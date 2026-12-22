
# InviteRead

Creation response only (WriterRole-gated): carries the token once.  #75: the token is the shareable secret — it must never appear in member-facing listings. Use ``PendingInviteRead`` for those.

## Properties

Name | Type
------------ | -------------
`accepted_at` | Date
`created_at` | Date
`email` | string
`expires_at` | Date
`id` | number
`org_id` | number
`role` | string
`token` | string

## Example

```typescript
import type { InviteRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "accepted_at": null,
  "created_at": null,
  "email": null,
  "expires_at": null,
  "id": null,
  "org_id": null,
  "role": null,
  "token": null,
} satisfies InviteRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as InviteRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


