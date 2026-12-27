
# ProbeAgentSignedCreated


## Properties

Name | Type
------------ | -------------
`assigned_monitors` | number
`auth_mode` | string
`created_at` | Date
`created_by_user_id` | number
`enrollment_expires_at` | Date
`id` | number
`is_active` | boolean
`is_online` | boolean
`key_id` | string
`last_seen_at` | Date
`name` | string
`org_id` | number
`signing_secret_prefix` | string
`token_prefix` | string
`enrollment_token` | string

## Example

```typescript
import type { ProbeAgentSignedCreated } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "assigned_monitors": null,
  "auth_mode": null,
  "created_at": null,
  "created_by_user_id": null,
  "enrollment_expires_at": null,
  "id": null,
  "is_active": null,
  "is_online": null,
  "key_id": null,
  "last_seen_at": null,
  "name": null,
  "org_id": null,
  "signing_secret_prefix": null,
  "token_prefix": null,
  "enrollment_token": null,
} satisfies ProbeAgentSignedCreated

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentSignedCreated
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


