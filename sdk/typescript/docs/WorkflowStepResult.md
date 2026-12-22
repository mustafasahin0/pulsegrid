
# WorkflowStepResult

Outcome of one step within a SyntheticRun (parsed from step JSON).

## Properties

Name | Type
------------ | -------------
`duration_ms` | number
`error` | string
`name` | string
`status` | string
`status_code` | number

## Example

```typescript
import type { WorkflowStepResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "duration_ms": null,
  "error": null,
  "name": null,
  "status": null,
  "status_code": null,
} satisfies WorkflowStepResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WorkflowStepResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


