
# ProbeAgentResultCreated

Ingestion response — the persisted result\'s identity.

## Properties

Name | Type
------------ | -------------
`checked_at` | Date
`id` | number
`status` | string

## Example

```typescript
import type { ProbeAgentResultCreated } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "checked_at": null,
  "id": null,
  "status": null,
} satisfies ProbeAgentResultCreated

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentResultCreated
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


