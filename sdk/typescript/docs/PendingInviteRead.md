
# PendingInviteRead

Token-free pending-invite view for the members listing (#75).  ``GET /orgs/members`` is open to every human org member, including the read-only ``member`` role. Serializing the invite token there let a read-only member steal a pending admin invite and escalate; the token is returned exactly once, in the WriterRole-gated creation response.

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

## Example

```typescript
import type { PendingInviteRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "accepted_at": null,
  "created_at": null,
  "email": null,
  "expires_at": null,
  "id": null,
  "org_id": null,
  "role": null,
} satisfies PendingInviteRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PendingInviteRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


