
# SyntheticWorkflowCreateRequest


## Properties

Name | Type
------------ | -------------
`interval_seconds` | number
`is_active` | boolean
`name` | string
`steps` | [Array&lt;WorkflowStep&gt;](WorkflowStep.md)

## Example

```typescript
import type { SyntheticWorkflowCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "interval_seconds": null,
  "is_active": null,
  "name": null,
  "steps": null,
} satisfies SyntheticWorkflowCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SyntheticWorkflowCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


