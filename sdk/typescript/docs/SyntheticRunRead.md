
# SyntheticRunRead


## Properties

Name | Type
------------ | -------------
`error_message` | string
`id` | number
`ran_at` | Date
`status` | string
`step_results` | [Array&lt;WorkflowStepResult&gt;](WorkflowStepResult.md)
`total_duration_ms` | number
`workflow_id` | number

## Example

```typescript
import type { SyntheticRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "error_message": null,
  "id": null,
  "ran_at": null,
  "status": null,
  "step_results": null,
  "total_duration_ms": null,
  "workflow_id": null,
} satisfies SyntheticRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SyntheticRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


