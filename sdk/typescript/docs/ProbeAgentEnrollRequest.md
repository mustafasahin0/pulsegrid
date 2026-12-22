
# ProbeAgentEnrollRequest

Enrollment exchange: the one-time token is the credential.

## Properties

Name | Type
------------ | -------------
`agent_id` | number
`enrollment_token` | string

## Example

```typescript
import type { ProbeAgentEnrollRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "agent_id": null,
  "enrollment_token": null,
} satisfies ProbeAgentEnrollRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentEnrollRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


