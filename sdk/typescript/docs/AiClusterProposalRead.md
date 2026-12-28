
# AiClusterProposalRead


## Properties

Name | Type
------------ | -------------
`clusters` | any
`created_at` | Date
`created_by` | number
`expires_at` | Date
`fallback` | boolean
`fallback_reason` | string
`id` | number
`org_id` | number
`status` | string
`updated_at` | Date

## Example

```typescript
import type { AiClusterProposalRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "clusters": null,
  "created_at": null,
  "created_by": null,
  "expires_at": null,
  "fallback": null,
  "fallback_reason": null,
  "id": null,
  "org_id": null,
  "status": null,
  "updated_at": null,
} satisfies AiClusterProposalRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiClusterProposalRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


