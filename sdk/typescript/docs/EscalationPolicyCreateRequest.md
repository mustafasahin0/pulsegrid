
# EscalationPolicyCreateRequest


## Properties

Name | Type
------------ | -------------
`description` | string
`name` | string
`steps` | [Array&lt;EscalationStepCreate&gt;](EscalationStepCreate.md)

## Example

```typescript
import type { EscalationPolicyCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "name": null,
  "steps": null,
} satisfies EscalationPolicyCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EscalationPolicyCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


