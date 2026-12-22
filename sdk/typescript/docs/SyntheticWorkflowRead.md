
# SyntheticWorkflowRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`id` | number
`interval_seconds` | number
`is_active` | boolean
`last_duration_ms` | number
`last_run_at` | Date
`last_status` | string
`name` | string
`org_id` | number
`steps` | [Array&lt;WorkflowStep&gt;](WorkflowStep.md)

## Example

```typescript
import type { SyntheticWorkflowRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "id": null,
  "interval_seconds": null,
  "is_active": null,
  "last_duration_ms": null,
  "last_run_at": null,
  "last_status": null,
  "name": null,
  "org_id": null,
  "steps": null,
} satisfies SyntheticWorkflowRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SyntheticWorkflowRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


