
# ProbeAgentEnrolled

Enrollment response — the HMAC signing secret exactly once.

## Properties

Name | Type
------------ | -------------
`agent_id` | number
`key_id` | string
`signing_secret` | string
`signing_secret_prefix` | string

## Example

```typescript
import type { ProbeAgentEnrolled } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "agent_id": null,
  "key_id": null,
  "signing_secret": null,
  "signing_secret_prefix": null,
} satisfies ProbeAgentEnrolled

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentEnrolled
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


